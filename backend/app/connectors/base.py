"""Abstract base class for accounting system connectors."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class ExportResult:
    """Result returned by an accounting connector."""

    status: str
    connector_name: str
    export_path: str | None = None
    external_id: str | None = None
    message: str = ""


class AccountingConnector(ABC):
    """Interface for exporting approved invoices to external accounting software."""

    @abstractmethod
    def export_invoice(self, invoice_payload: dict[str, Any]) -> ExportResult:
        """Push an approved invoice to the target accounting system."""
