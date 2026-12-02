import csv
import io
import json
from collections.abc import Iterable, Iterator
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.repositories.audit_event import AuditEventRepository
from app.schemas.audit_event import AuditEventFilters
from app.services.audit_event import AuditEventService

MAX_EXPORT_ROWS = 10_000

EXPORT_COLUMNS = (
    "id",
    "event_id",
    "actor_id",
    "action",
    "resource_type",
    "resource_id",
    "occurred_at",
    "details",
    "created_at",
)

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class ExportLimitExceededError(Exception):
    pass


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    elif hasattr(value, "isoformat"):
        text = value.isoformat()
    else:
        text = str(value)

    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _row(values: Iterable[str]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer).writerow(values)
    return buffer.getvalue()


def iter_csv(events: Iterable[AuditEvent]) -> Iterator[str]:
    yield _row(EXPORT_COLUMNS)
    for event in events:
        yield _row(_cell(getattr(event, column)) for column in EXPORT_COLUMNS)


def render_csv(events: Iterable[AuditEvent]) -> str:
    return "".join(iter_csv(events))


class EventExportService:
    def __init__(self, session: Session, max_rows: int = MAX_EXPORT_ROWS):
        self.repository = AuditEventRepository(session)
        self.max_rows = max_rows

    def export_csv(
        self, application_id: UUID, filters: AuditEventFilters
    ) -> Iterator[str]:
        AuditEventService._validate_period(filters)

        events = self.repository.list_for_export(
            application_id, filters, self.max_rows + 1
        )
        if len(events) > self.max_rows:
            raise ExportLimitExceededError(self.max_rows)

        return iter_csv(events)
