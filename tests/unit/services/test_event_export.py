import csv
import io
from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.repositories.audit_event import AuditEventRepository
from app.schemas.audit_event import AuditEventFilters
from app.services.audit_event import InvalidPeriodError
from app.services.event_export import (
    EXPORT_COLUMNS,
    EventExportService,
    ExportLimitExceededError,
    render_csv,
)

APPLICATION_ID = uuid4()


def make_event(**overrides):
    fields = {
        "id": uuid4(),
        "application_id": APPLICATION_ID,
        "event_id": "evt-001",
        "actor_id": "user-25",
        "action": "occupation.ended",
        "resource_type": "occupation",
        "resource_id": "occ-90",
        "occurred_at": datetime(2026, 11, 20, 14, tzinfo=UTC),
        "details": {"terrain_id": "terrain-12"},
        "created_at": datetime(2026, 11, 20, 14, 0, 1, tzinfo=UTC),
    }
    fields.update(overrides)
    return AuditEvent(**fields)


def parse(content):
    return list(csv.DictReader(io.StringIO(content)))


@pytest.fixture
def repository():
    return Mock(spec=AuditEventRepository)


@pytest.fixture
def service(repository):
    instance = EventExportService(Mock(spec=Session), max_rows=2)
    instance.repository = repository
    return instance


def test_render_csv_header_only_when_empty():
    content = render_csv([])

    assert content.splitlines() == [",".join(EXPORT_COLUMNS)]


def test_render_csv_row_values():
    event = make_event()

    [row] = parse(render_csv([event]))

    assert row["id"] == str(event.id)
    assert row["event_id"] == "evt-001"
    assert row["occurred_at"] == "2026-11-20T14:00:00+00:00"
    assert row["details"] == '{"terrain_id": "terrain-12"}'


def test_render_csv_empty_optional_fields():
    [row] = parse(render_csv([make_event(actor_id=None, resource_id=None, details=None)]))

    assert row["actor_id"] == ""
    assert row["resource_id"] == ""
    assert row["details"] == ""


def test_render_csv_keeps_commas_and_quotes_in_one_cell():
    details = {"note": 'contém, vírgula e "aspas"'}

    [row] = parse(render_csv([make_event(details=details)]))

    assert row["details"] == '{"note": "contém, vírgula e \\"aspas\\""}'


@pytest.mark.parametrize("value", ["=HYPERLINK(1)", "+1", "-1", "@SUM(A1)"])
def test_render_csv_neutralizes_formulas(value):
    [row] = parse(render_csv([make_event(actor_id=value)]))

    assert row["actor_id"] == f"'{value}"


def test_export_csv(service, repository):
    filters = AuditEventFilters(actor_id="user-25")
    repository.list_for_export.return_value = [make_event()]

    rows = service.export_csv(APPLICATION_ID, filters)

    assert len(parse("".join(rows))) == 1
    repository.list_for_export.assert_called_once_with(APPLICATION_ID, filters, 3)


def test_export_csv_over_limit(service, repository):
    repository.list_for_export.return_value = [make_event() for _ in range(3)]

    with pytest.raises(ExportLimitExceededError):
        service.export_csv(APPLICATION_ID, AuditEventFilters())


def test_export_csv_with_inverted_period(service, repository):
    filters = AuditEventFilters(
        occurred_from=datetime(2026, 11, 20, tzinfo=UTC),
        occurred_to=datetime(2026, 11, 19, tzinfo=UTC),
    )

    with pytest.raises(InvalidPeriodError):
        service.export_csv(APPLICATION_ID, filters)

    repository.list_for_export.assert_not_called()
