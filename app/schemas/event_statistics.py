from pydantic import BaseModel


class EventStatistics(BaseModel):
    total_events: int
    unique_actors: int
    events_by_action: dict[str, int]
    events_by_resource_type: dict[str, int]