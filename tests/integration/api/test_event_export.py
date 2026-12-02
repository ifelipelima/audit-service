import csv
import io
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.event_export import EXPORT_COLUMNS

client = TestClient(app)
EVENTS_URL = "/api/v1/events"
EXPORT_URL = "/api/v1/events/export"


def register(api_key, **fields):
    payload = {
        "event_id": f"evt-{uuid4().hex[:8]}",
        "action": "occupation.ended",
        "resource_type": "occupation",
        "occurred_at": "2026-11-20T14:00:00Z",
    }
    payload.update(fields)
    response = client.post(EVENTS_URL, json=payload, headers={"X-API-Key": api_key})
    assert response.status_code == 201
    return response.json()


def export(api_key, **params):
    response = client.get(EXPORT_URL, params=params, headers={"X-API-Key": api_key})
    assert response.status_code == 200, response.text
    text = response.content.decode("utf-8-sig")
    return response, list(csv.DictReader(io.StringIO(text)))


@pytest.fixture
def populated(make_application):
    _, api_key = make_application()
    register(api_key, actor_id="user-1", occurred_at="2026-11-18T10:00:00Z")
    register(
        api_key,
        actor_id="user-2",
        occurred_at="2026-11-19T10:00:00Z",
        details={"reason": "harvest, finished"},
    )
    register(
        api_key,
        actor_id="user-1",
        action="terrain.created",
        resource_type="terrain",
        occurred_at="2026-11-20T10:00:00Z",
    )
    return api_key


def test_export_requires_api_key():
    assert client.get(EXPORT_URL).status_code == 401


def test_export_returns_csv_file(populated):
    response, rows = export(populated)

    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "audit-events.csv" in response.headers["content-disposition"]
    assert response.content.startswith("﻿".encode())
    assert list(rows[0].keys()) == list(EXPORT_COLUMNS)
    assert len(rows) == 3


def test_export_orders_most_recent_first(populated):
    _, rows = export(populated)

    dates = [row["occurred_at"] for row in rows]
    assert dates == sorted(dates, reverse=True)


def test_export_keeps_details_as_json(populated):
    _, rows = export(populated, actor_id="user-2")

    assert [row["details"] for row in rows] == ['{"reason": "harvest, finished"}']


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"actor_id": "user-1"}, 2),
        ({"action": "terrain.created"}, 1),
        ({"resource_type": "occupation"}, 2),
        ({"occurred_from": "2026-11-19T00:00:00Z"}, 2),
        ({"actor_id": "nobody"}, 0),
    ],
)
def test_export_applies_filters(populated, params, expected):
    _, rows = export(populated, **params)

    assert len(rows) == expected


def test_export_rejects_inverted_period(populated):
    response = client.get(
        EXPORT_URL,
        params={
            "occurred_from": "2026-11-20T00:00:00Z",
            "occurred_to": "2026-11-19T00:00:00Z",
        },
        headers={"X-API-Key": populated},
    )

    assert response.status_code == 422


def test_export_only_includes_own_events(populated, make_application):
    _, other_key = make_application()
    register(other_key)

    _, own_rows = export(other_key)
    _, populated_rows = export(populated)

    assert len(own_rows) == 1
    assert len(populated_rows) == 3


def test_get_event_by_id_still_works(populated):
    created = register(populated)

    response = client.get(
        f"{EVENTS_URL}/{created['id']}", headers={"X-API-Key": populated}
    )

    assert response.status_code == 200
