"""Re-export settings from app.core.config for backward compatibility."""

from app.core.config import Settings, get_settings

__all__ = ["Settings", "get_settings"]
