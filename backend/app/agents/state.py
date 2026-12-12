"""LangGraph state definition for the InvoiceFlow AI pipeline."""

from typing import Any, TypedDict


class InvoiceGraphState(TypedDict, total=False):
    """Mutable state passed across LangGraph nodes."""

    invoice_id: int
    file_path: str
    mime_type: str
    original_filename: str
    extracted_data: dict[str, Any]
    validation_results: dict[str, Any]
    anomaly_score: float
    anomaly_explanation: str
    decision: str
    decision_reasons: list[str]
    export_status: str
    export_path: str
    error: str | None
