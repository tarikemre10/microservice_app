"""Create Order Saga (docs/messaging.md §3).

| # | Service    | Action                   | Compensation          | Type          | Timeout  |
|---|------------|--------------------------|-----------------------|---------------|----------|
| 1 | order      | order APPROVAL_PENDING   | order REJECTED        | compensatable | –        |
| 2 | consumer   | VerifyConsumer           | –                     | read-only     | rollback |
| 3 | kitchen    | CreateTicket             | RejectTicket          | compensatable | rollback |
| 4 | accounting | AuthorizeCard            | ReverseAuthorization* | pivot         | rollback |
| 5 | kitchen    | ApproveTicket            | –                     | retriable     | retry    |
| 6 | order      | order APPROVED           | –                     | retriable     | –        |

Step 1 has no forward action: the order is already created by the request that starts the saga.

* Steps after the pivot cannot fail, so this compensation never runs in the normal flow; it is
sent only when AuthorizeCard itself times out. The card may have been authorized meanwhile:
accounting processes both commands in order from the same partition and the payment ends up
REVERSED.
"""

from order_service import events
from order_service.saga.framework import (
    Command,
    SagaContext,
    SagaDefinition,
    Step,
    TimeoutPolicy,
)

CREATE_ORDER = "CREATE_ORDER"


def _order_id(ctx: SagaContext) -> dict:
    return {"orderId": ctx.order.id}


def _verify_consumer(ctx: SagaContext) -> dict:
    return {"consumerId": ctx.order.consumer_id, "orderId": ctx.order.id}


def _create_ticket(ctx: SagaContext) -> dict:
    order = ctx.order
    return {
        "orderId": order.id,
        "restaurantId": order.restaurant_id,
        "lineItems": [
            {"menuItemId": li.menu_item_id, "name": li.name, "quantity": li.quantity}
            for li in order.line_items
        ],
    }


def _authorize_card(ctx: SagaContext) -> dict:
    order = ctx.order
    return {
        "orderId": order.id,
        "consumerId": order.consumer_id,
        "amount": str(order.total),
        "cardLast4": order.card_last4,
    }


def _reject_order(ctx: SagaContext) -> None:
    ctx.order.reject(ctx.failure_reason)
    events.order_rejected(ctx.session, ctx.order)


def _approve_order(ctx: SagaContext) -> None:
    ctx.order.approve()
    events.order_approved(ctx.session, ctx.order)


create_order_saga = SagaDefinition(
    CREATE_ORDER,
    (
        Step("createOrder", compensate_local=_reject_order),
        Step(
            "verifyConsumer",
            invoke=Command("consumer.commands", "VerifyConsumer", _verify_consumer),
            on_timeout=TimeoutPolicy.COMPENSATE,
        ),
        Step(
            "createTicket",
            invoke=Command("kitchen.commands", "CreateTicket", _create_ticket),
            compensate=Command("kitchen.commands", "RejectTicket", _order_id),
            on_timeout=TimeoutPolicy.COMPENSATE,
        ),
        Step(
            "authorizeCard",
            invoke=Command("accounting.commands", "AuthorizeCard", _authorize_card),
            compensate=Command("accounting.commands", "ReverseAuthorization", _order_id),
            on_timeout=TimeoutPolicy.COMPENSATE,
        ),
        Step(
            "approveTicket",
            invoke=Command("kitchen.commands", "ApproveTicket", _order_id),
            retriable=True,
        ),
        Step("approveOrder", local=_approve_order, retriable=True),
    ),
)
