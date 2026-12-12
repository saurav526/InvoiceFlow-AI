"""Self-hosted Langfuse HTTP trace emitter for agent pipeline observability."""

from datetime import datetime, timezone
from typing import Any
import uuid

import httpx

from app.core.config import get_settings


def emit_langfuse_trace(
    invoice_id: int,
    status: str,
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Send a trace event to self-hosted Langfuse when keys are configured."""
    settings = get_settings()
    if not settings.langfuse_public_key or not settings.langfuse_secret_key:
        return False

    payload = {
        "batch": [
            {
                "id": str(uuid.uuid4()),
                "type": "trace-create",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "body": {
                    "id": f"invoiceflow-inv-{invoice_id}",
                    "name": "invoice_pipeline",
                    "metadata": {"invoice_id": invoice_id, "status": status, **(metadata or {})},
                },
            }
        ]
    }
    try:
        resp = httpx.post(
            f"{settings.langfuse_host.rstrip('/')}/api/public/ingestion",
            auth=(settings.langfuse_public_key, settings.langfuse_secret_key),
            json=payload,
            timeout=3.0,
        )
        return resp.status_code < 400
    except Exception:
        return False
