from datetime import datetime, timezone


def now() -> datetime:
    """Naive UTC now. Tests patch this function."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt: datetime | None) -> str | None:
    return None if dt is None else dt.isoformat() + "Z"
