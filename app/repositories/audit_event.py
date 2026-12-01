from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.audit_event import AuditEvent
from app.schemas.audit_event import AuditEventCreate, AuditEventFilters


class AuditEventRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_statistics(
        self,
        application_id: UUID,
        filters: AuditEventFilters,
    ) -> dict[str, int | dict[str, int]]:
        events = self._build_filtered_query(application_id, filters).subquery()

        total_events, unique_actors = self.session.execute(
            select(
                func.count(), func.count(func.distinct(events.c.actor_id))
            ).select_from(events)
        ).one()

        events_by_action = dict(
            self.session.execute(
                select(events.c.action, func.count())
                .select_from(events)
                .group_by(events.c.action)
            ).all()
        )

        events_by_resource_type = dict(
            self.session.execute(
                select(events.c.resource_type, func.count())
                .select_from(events)
                .group_by(events.c.resource_type)
            ).all()
        )

        return {
            "total_events": total_events,
            "unique_actors": unique_actors,
            "events_by_action": events_by_action,
            "events_by_resource_type": events_by_resource_type,
        }

    def create(self, application_id: UUID, data: AuditEventCreate) -> AuditEvent:
        event = AuditEvent(application_id=application_id, **data.model_dump())
        self.session.add(event)
        return event

    def get_by_event_id(self, application_id: UUID, event_id: str) -> AuditEvent | None:
        stmt = select(AuditEvent).where(
            AuditEvent.application_id == application_id,
            AuditEvent.event_id == event_id,
        )
        return self.session.scalar(stmt)

    def list_for_export(
        self,
        application_id: UUID,
        filters: AuditEventFilters,
        max_rows: int,
    ) -> list[AuditEvent]:
        stmt = (
            self._build_filtered_query(application_id, filters)
            .order_by(AuditEvent.occurred_at.desc(), AuditEvent.created_at.desc())
            .limit(max_rows)
        )

        return list(self.session.scalars(stmt))

    def list(
        self,
        application_id: UUID,
        filters: AuditEventFilters,
        limit: int,
        offset: int,
    ) -> list[AuditEvent]:
        stmt = (
            self._build_filtered_query(application_id, filters)
            .order_by(AuditEvent.occurred_at.desc(), AuditEvent.created_at.desc())
            .limit(limit)
            .offset(offset)
        )

        return list(self.session.scalars(stmt))

    def get_by_id(self, application_id: UUID, id: UUID) -> AuditEvent | None:
        stmt = select(AuditEvent).where(
            AuditEvent.application_id == application_id,
            AuditEvent.id == id,
        )
        return self.session.scalar(stmt)

    def _build_filtered_query(
        self,
        application_id: UUID,
        filters: AuditEventFilters,
    ) -> Select[tuple[AuditEvent]]:
        stmt = select(AuditEvent).where(AuditEvent.application_id == application_id)

        for field in ("actor_id", "action", "resource_type", "resource_id"):
            value = getattr(filters, field)
            if value is not None:
                stmt = stmt.where(getattr(AuditEvent, field) == value)

        if filters.occurred_from is not None:
            stmt = stmt.where(AuditEvent.occurred_at >= filters.occurred_from)
        if filters.occurred_to is not None:
            stmt = stmt.where(AuditEvent.occurred_at <= filters.occurred_to)

        return stmt
