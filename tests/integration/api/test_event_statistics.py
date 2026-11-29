from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.security import generate_api_key, hash_api_key
from app.db.session import SessionLocal
from app.main import app
from app.models.application import Application, AuditEvent


@pytest.fixture
def audit_data():
    api_key = generate_api_key()
    suffix = uuid4().hex[:12]

    with SessionLocal() as session:
        application = Application(
            name="Test Application",
            slug=f"test-application-{suffix}",
            api_key_hash=hash_api_key(api_key),
        )
        other_application = Application(
            name="Other Application",
            slug=f"other-application-{suffix}",
            api_key_hash=hash_api_key(generate_api_key()),
        )

        session.add_all([application, other_application])
        session.flush()

        application_ids = [application.id, other_application.id]

        events = [
            (application.id, "user-1", "resource.created"),
            (application.id, "user-1", "resource.updated"),
            (application.id, "user-2", "resource.updated"),
            (other_application.id, "user-3", "resource.deleted"),
        ]

        for index, (app_id, actor_id, action) in enumerate(events):
            event = AuditEvent(
                application_id=app_id,
                event_id=f"{suffix}-{index}",
                actor_id=actor_id,
                action=action,
                resource_type="resource",
                resource_id=str(index),
                occurred_at=datetime.now(timezone.utc),
                details={"info": f"Event {index} details"},
            )
            session.add(event)

        session.commit()

    try:
        yield api_key
    finally:
        with SessionLocal() as session:
            session.execute(delete(AuditEvent).where(AuditEvent.application_id.in_(application_ids)))
            session.execute(delete(Application).where(Application.id.in_(application_ids)))
            session.commit()

def test_statistics_with_filters(audit_data):
    headers = {"X-API-Key": audit_data}

    with TestClient(app) as client:
        response = client.get("/api/v1/events/stats", headers=headers)
        filtered = client.get("/api/v1/events/stats", headers=headers, params={"action": "resource.updated"})

    assert response.status_code == 200
    data = response.json()
    assert data["total_events"] == 3
    assert data["unique_actors"] == 2
    assert data["events_by_action"] == {
        "resource.created": 1,
        "resource.updated": 2,
    }
    assert data["events_by_resource_type"] == {"resource": 3}

    assert filtered.status_code == 200
    filtered_data = filtered.json()
    assert filtered_data["total_events"] == 2
    assert filtered_data["unique_actors"] == 2
    assert filtered_data["events_by_action"] == {"resource.updated": 2}
    assert filtered_data["events_by_resource_type"] == {"resource": 2}

def test_statistics_invalid_period(audit_data):
    headers = {"X-API-Key": audit_data}
    now = datetime.now(timezone.utc)

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/events/stats",
            headers=headers,
            params={
                "occurred_from": (now + timedelta(days=1)).isoformat(),
                "occurred_to": (now - timedelta(days=1)).isoformat(),
            },
        )

    assert response.status_code == 422
