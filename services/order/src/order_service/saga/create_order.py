"""Create Order Saga (docs/messaging.md §3, kitap Tablo 4.1).

| # | Servis     | İşlem                    | Compensation          | Tür           | Aşımda   |
|---|------------|--------------------------|-----------------------|---------------|----------|
| 1 | order      | sipariş APPROVAL_PENDING | sipariş REJECTED      | compensatable | –        |
| 2 | consumer   | VerifyConsumer           | –                     | salt okuma    | geri sar |
| 3 | kitchen    | CreateTicket             | RejectTicket          | compensatable | geri sar |
| 4 | accounting | AuthorizeCard            | ReverseAuthorization* | pivot         | geri sar |
| 5 | kitchen    | ApproveTicket            | –                     | retriable     | tekrarla |
| 6 | order      | sipariş APPROVED         | –                     | retriable     | –        |

1. adımın ileri yönü yoktur: sipariş, saga'yı başlatan istekte zaten oluşturulur.

\* Pivot'tan sonraki adımlar başarısız olmadığı için bu compensation normal akışta hiç
çalışmaz; yalnızca AuthorizeCard'ın kendisi zaman aşımına uğrarsa gönderilir. Kart bu arada
onaylanmış olabilir: accounting iki komutu aynı partition'dan sırayla işler, ödeme REVERSED olur.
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
