"""Decline Order Saga: the restaurant declined the order (Kitchen `TicketDeclined`).

| # | Service    | Action                          | Compensation | Type      |
|---|------------|---------------------------------|--------------|-----------|
| 1 | order      | order CANCEL_PENDING            | –            | –         |
| 2 | accounting | ReverseAuthorization            | –            | retriable |
| 3 | order      | order CANCELLED (decline_reason)| –            | retriable |

Step 1 has no forward action: the handler that starts the saga locks the order and stores the
reason. The ticket is already DECLINED, so no step can fail; on timeout the command is resent.
"""

from order_service import events
from order_service.saga.framework import Command, SagaContext, SagaDefinition, Step

DECLINE_ORDER = "DECLINE_ORDER"


def _order_id(ctx: SagaContext) -> dict:
    return {"orderId": ctx.order.id}


def _confirm_cancel(ctx: SagaContext) -> None:
    ctx.order.confirm_cancel()
    events.order_cancelled(ctx.session, ctx.order)


decline_order_saga = SagaDefinition(
    DECLINE_ORDER,
    (
        Step("beginDeclineOrder"),
        Step(
            "reverseAuthorization",
            invoke=Command("accounting.commands", "ReverseAuthorization", _order_id),
            retriable=True,
        ),
        Step("confirmDeclineOrder", local=_confirm_cancel, retriable=True),
    ),
)
