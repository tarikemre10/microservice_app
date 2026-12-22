"""Common envelope for all Kafka messages (event, command, reply)."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class MessageKind(StrEnum):
    EVENT = "event"  # Something happened; every subscriber receives it.
    COMMAND = "command"  # The saga orchestrator asks a service to do something.
    REPLY = "reply"  # Result of a command, sent back to the orchestrator.


class Outcome(StrEnum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"


class Envelope(BaseModel):
    message_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    type: str
    kind: MessageKind
    source: str
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None
    # For commands and replies
    saga_id: str | None = None
    reply_to: str | None = None
    outcome: Outcome | None = None

    def to_bytes(self) -> bytes:
        return self.model_dump_json().encode()

    @classmethod
    def from_bytes(cls, data: bytes) -> "Envelope":
        return cls.model_validate_json(data)

    def header_dict(self) -> dict[str, str]:
        """Kafka headers, so messages can be routed and traced without decoding them."""
        headers = {"message_id": self.message_id, "type": self.type, "kind": self.kind.value}
        if self.request_id:
            headers["request_id"] = self.request_id
        return headers


def headers_to_kafka(headers: dict[str, str]) -> list[tuple[str, bytes]]:
    return [(k, v.encode()) for k, v in headers.items()]


def headers_from_kafka(headers: list[tuple[str, bytes]] | None) -> dict[str, str]:
    return {k: v.decode() for k, v in headers or []}
