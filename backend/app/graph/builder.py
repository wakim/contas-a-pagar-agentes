"""Montagem do StateGraph.

O LOOP do projeto é o ciclo `extract_invoice ⇄ validate_extraction`: a validação
devolve os erros e a aresta condicional manda extrair de novo (até 3 tentativas).
O GRAFO é o processo inteiro em volta desse loop: ler, classificar, conferir,
pausar para humanos e finalizar. As decisões de negócio ficam em `routes.py`.
"""

from langgraph.graph import END, START, StateGraph

from app.graph import nodes, routes
from app.graph.state import InvoiceState


def build_builder() -> StateGraph:
    builder = StateGraph(InvoiceState)

    # Nós
    for name in (
        "load_pdf_text",
        "classify_document",
        "extract_invoice",
        "validate_extraction",
        "match_purchase_order",
        "manager_approval",
        "draft_supplier_email",
        "review_supplier_email",
        "manual_review",
        "schedule_payment",
        "mark_supplier_contacted",
        "reject_document",
    ):
        builder.add_node(name, getattr(nodes, name))

    # Arestas fixas
    builder.add_edge(START, "load_pdf_text")
    builder.add_edge("load_pdf_text", "classify_document")
    builder.add_edge("extract_invoice", "validate_extraction")
    builder.add_edge("draft_supplier_email", "review_supplier_email")
    builder.add_edge("schedule_payment", END)
    builder.add_edge("mark_supplier_contacted", END)
    builder.add_edge("reject_document", END)

    # Arestas condicionais (uma função pura por decisão, em routes.py)
    builder.add_conditional_edges(
        "classify_document",
        routes.after_classify,
        {
            "extract_invoice": "extract_invoice",
            "reject_document": "reject_document",
            "manual_review": "manual_review",
        },
    )
    builder.add_conditional_edges(
        "validate_extraction",
        routes.after_validate,
        {
            "match_purchase_order": "match_purchase_order",
            "extract_invoice": "extract_invoice",  # ← volta do LOOP
            "manual_review": "manual_review",
        },
    )
    builder.add_conditional_edges(
        "match_purchase_order",
        routes.after_match,
        {
            "schedule_payment": "schedule_payment",
            "manager_approval": "manager_approval",
            "draft_supplier_email": "draft_supplier_email",
            "manual_review": "manual_review",
        },
    )
    builder.add_conditional_edges(
        "manager_approval",
        routes.after_manager_approval,
        {"schedule_payment": "schedule_payment", "reject_document": "reject_document"},
    )
    builder.add_conditional_edges(
        "review_supplier_email",
        routes.after_email_review,
        {
            "mark_supplier_contacted": "mark_supplier_contacted",
            "reject_document": "reject_document",
        },
    )
    builder.add_conditional_edges(
        "manual_review",
        routes.after_manual_review,
        {"validate_extraction": "validate_extraction", "reject_document": "reject_document"},
    )
    return builder


builder = build_builder()
