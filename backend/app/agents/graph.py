"""LangGraph StateGraph orchestrating the end-to-end invoice pipeline."""

from typing import Any

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.anomaly import run_anomaly_node
from app.agents.decision import run_decision_node
from app.agents.export import run_export_node
from app.agents.extraction import run_extraction_node
from app.agents.ingestion import run_ingestion_node
from app.agents.state import InvoiceGraphState
from app.agents.validation import run_validation_node
from app.core.langfuse_tracer import emit_langfuse_trace
from app.database import SessionLocal
from app.models.invoice import Invoice, InvoiceStatus
from app.services.audit import record_audit_log
from app.services.llm import LLMProvider


def build_invoice_graph(db: Session, llm: LLMProvider | None = None) -> Any:
    """Compile the 6-node LangGraph state machine for invoice processing."""
    graph = StateGraph(InvoiceGraphState)

    graph.add_node("ingestion", lambda s: run_ingestion_node(s, db=db))
    graph.add_node("extraction", lambda s: run_extraction_node(s, db=db, llm=llm))
    graph.add_node("validation", lambda s: run_validation_node(s, db=db))
    graph.add_node("anomaly", lambda s: run_anomaly_node(s, db=db, llm=llm))
    graph.add_node("decision", lambda s: run_decision_node(s, db=db))
    graph.add_node("export", lambda s: run_export_node(s, db=db))

    graph.add_edge(START, "ingestion")
    graph.add_edge("ingestion", "extraction")
    graph.add_edge("extraction", "validation")
    graph.add_edge("validation", "anomaly")
    graph.add_edge("anomaly", "decision")

    def route_after_decision(state: InvoiceGraphState) -> str:
        if state.get("decision") == InvoiceStatus.APPROVED.value:
            return "export"
        return END

    graph.add_conditional_edges(
        "decision",
        route_after_decision,
        {"export": "export", END: END},
    )
    graph.add_edge("export", END)
    return graph.compile()


def process_invoice_pipeline(
    invoice_id: int,
    db: Session | None = None,
    llm: LLMProvider | None = None,
) -> InvoiceGraphState:
    """Execute the full LangGraph pipeline for an invoice with error recovery."""
    owns_session = db is None
    session = db or SessionLocal()
    try:
        app_graph = build_invoice_graph(db=session, llm=llm)
        result: InvoiceGraphState = app_graph.invoke({"invoice_id": invoice_id})
        emit_langfuse_trace(
            invoice_id=invoice_id,
            status=str(result.get("decision", "completed")),
            metadata={"anomaly_score": result.get("anomaly_score")},
        )
        return result
    except Exception as exc:
        invoice = session.get(Invoice, invoice_id)
        if invoice is not None:
            invoice.status = InvoiceStatus.FAILED.value
            invoice.error_message = str(exc)
            session.commit()
            record_audit_log(
                db=session,
                invoice_id=invoice_id,
                node_name="pipeline_error",
                inputs={"invoice_id": invoice_id},
                outputs={"error": str(exc)},
                latency_ms=0.0,
                status="failed",
            )
        return {"invoice_id": invoice_id, "error": str(exc)}
    finally:
        if owns_session:
            session.close()
