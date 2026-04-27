from app.models import Sensitivity


def requires_external_confirmation(sensitivity: Sensitivity) -> bool:
    """Return whether explicit confirmation is required before external fanout."""
    return sensitivity in {"work-related", "private", "sensitive"}
