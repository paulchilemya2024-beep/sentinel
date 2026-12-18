from datetime import timezone
from ipaddress import IPv4Address
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=100)
    timestamp: AwareDatetime
    user_id: str = Field(min_length=1, max_length=100)
    device_id: str = Field(min_length=1, max_length=100)
    source_ip: IPv4Address
    kind: Literal["auth", "network"]
    outcome: Literal["success", "failure", "allowed", "blocked"]
    bytes_out: int = Field(ge=0, le=10**12, strict=True)

    @classmethod
    def valid_outcome(cls, event):
        outcomes = {"auth": {"success", "failure"}, "network": {"allowed", "blocked"}}
        return event.outcome in outcomes[event.kind]


FEATURES = ("auth_failure", "network_blocked", "bytes_out", "hour_utc")


def feature_vector(event):
    return [
        int(event.outcome == "failure"),
        int(event.outcome == "blocked"),
        event.bytes_out,
        event.timestamp.astimezone(timezone.utc).hour,
    ]

