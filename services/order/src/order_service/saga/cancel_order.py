"""Cancel Order Saga (docs/messaging.md §4). Semantic lock: while cancelling, the order and
the ticket are locked in CANCEL_PENDING, so the restaurant cannot accept the order.

| # | Service    | Action                   | Compensation               | Type          |
|---|------------|--------------------------|----------------------------|---------------|
| 1 | order      | order CANCEL_PENDING     | order back to APPROVED     | compensatable |
| 2 | kitchen    | BeginCancelTicket        | –                          | pivot         |
| 3 | accounting | ReverseAuthorization     | –                          | retriable     |
| 4 | kitchen    | ConfirmCancelTicket      | –                          | retriable     |
| 5 | order      | order CANCELLED          | –                          | retriable     |

On timeout every command is resent (default `RETRY`): the customer asked to cancel, the order
stays locked in CANCEL_PENDING and completes when the participant is back.
"""

from order_service import events
from order_service.saga.framework import Command, SagaContext, SagaDefinition, Step

CANCEL_ORDER = "CANCEL_ORDER"


def _order_id(ctx: SagaContext) -> dict:
    return {"orderId": ctx.order.id}


def _begin_cancel(ctx: SagaContext) -> None:
    ctx.order.begin_cancel()  # UnsupportedStateTransition if not APPROVED -> API returns 409


def _undo_cancel(ctx: SagaContext) -> None:
    # The restaurant already accepted (TICKET_ALREADY_ACCEPTED): the customer can see the reason.
    ctx.order.undo_cancel(ctx.failure_reason)


def _confirm_cancel(ctx: SagaContext) -> None:
    ctx.order.confirm_cancel()
    events.order_cancelled(ctx.session, ctx.order)


cancel_order_saga = SagaDefinition(
    CANCEL_ORDER,
    (
        Step("beginCancelOrder", local=_begin_cancel, compensate_local=_undo_cancel),
        Step(
            "beginCancelTicket",
            invoke=Command("kitchen.commands", "BeginCancelTicket", _order_id),
        ),
        Step(
            "reverseAuthorization",
            invoke=Command("accounting.commands", "ReverseAuthorization", _order_id),
            retriable=True,
        ),
        Step(
            "confirmCancelTicket",
            invoke=Command("kitchen.commands", "ConfirmCancelTicket", _order_id),
            retriable=True,
        ),
        Step("confirmCancelOrder", local=_confirm_cancel, retriable=True),
    ),
)
