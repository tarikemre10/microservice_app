from unittest.mock import MagicMock

import pytest
from fd_common.context import request_id_var, set_service_name
from fd_common.messaging import Envelope, MessageKind, Outcome, publish_event, reply, send_command
from fd_common.messaging.envelope import headers_from_kafka, headers_to_kafka


def fake_session() -> MagicMock:
    return MagicMock()


def added_row(session: MagicMock):
    return session.add.call_args.args[0]


def test_envelope_roundtrip() -> None:
    env = Envelope(type="OrderCreated", kind=MessageKind.EVENT, source="order", payload={"a": 1})
    again = Envelope.from_bytes(env.to_bytes())
    assert again == env
    assert len(env.message_id) == 32


def test_headers_roundtrip() -> None:
    env = Envelope(type="X", kind=MessageKind.EVENT, source="s", request_id="r-1")
    kafka_headers = headers_to_kafka(env.header_dict())
    assert headers_from_kafka(kafka_headers) == {
        "message_id": env.message_id,
        "type": "X",
        "kind": "event",
        "request_id": "r-1",
    }


def test_publish_event_writes_outbox_row_with_request_id() -> None:
    set_service_name("order")
    session = fake_session()
    token = request_id_var.set("req-9")
    try:
        env = publish_event(session, "order.events", "OrderCreated", {"orderId": "o1"}, key="o1")
    finally:
        request_id_var.reset(token)
    row = added_row(session)
    assert row.topic == "order.events"
    assert row.key == "o1"
    assert row.type == "OrderCreated"
    assert row.kind == "event"
    assert row.value["source"] == "order"
    assert row.headers["request_id"] == "req-9"
    assert env.request_id == "req-9"


def test_command_and_reply_keep_saga_id() -> None:
    session = fake_session()
    cmd = send_command(
        session,
        "kitchen.commands",
        "CreateTicket",
        {"orderId": "o1"},
        saga_id="saga-1",
        reply_to="order.saga-replies",
    )
    assert added_row(session).key == "saga-1"
    assert cmd.kind is MessageKind.COMMAND

    rep = reply(session, cmd, Outcome.FAILURE, {"reason": "x"})
    row = added_row(session)
    assert row.topic == "order.saga-replies"
    assert rep.type == "CreateTicketReply"
    assert rep.saga_id == "saga-1"
    assert rep.outcome is Outcome.FAILURE


def test_reply_requires_a_command() -> None:
    event = Envelope(type="X", kind=MessageKind.EVENT, source="s")
    with pytest.raises(ValueError):
        reply(fake_session(), event, Outcome.SUCCESS)
