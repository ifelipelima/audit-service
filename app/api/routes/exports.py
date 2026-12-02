from itertools import chain
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_application
from app.db.session import get_db
from app.models.application import Application
from app.schemas.audit_event import AuditEventFilters
from app.services.audit_event import InvalidPeriodError
from app.services.event_export import EventExportService, ExportLimitExceededError

router = APIRouter(
    prefix="/events",
    tags=["Exports"],
)


@router.get(
    "/export",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {"text/csv": {}},
            "description": "Eventos da aplicação em CSV",
        },
        422: {"description": "Período inválido ou limite de exportação excedido"},
    },
)
def export_events(
    application: Annotated[Application, Depends(get_current_application)],
    session: Annotated[Session, Depends(get_db)],
    filters: Annotated[AuditEventFilters, Query()],
) -> StreamingResponse:
    try:
        rows = EventExportService(session).export_csv(application.id, filters)
    except InvalidPeriodError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="occurred_from must be before occurred_to.",
        ) from exc
    except ExportLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Export exceeds the limit of {exc.args[0]} events. "
                "Narrow the filters."
            ),
        ) from exc

    return StreamingResponse(
        chain(["\ufeff"], rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="audit-events.csv"'},
    )
