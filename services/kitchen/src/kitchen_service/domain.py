"""Kitchen domain'i: Ticket durum makinesi (saf Python, DB'siz test edilir).

Ticket, siparişin mutfaktaki karşılığıdır; id'si siparişin id'siyle aynıdır (K84).
Saga komutları ve restoran API'si durumları yalnızca `apply` ile değiştirir.
"""

from collections.abc import Mapping
from enum import StrEnum


class TicketState(StrEnum):
    CREATE_PENDING = "CREATE_PENDING"  # saga sürüyor, restoran henüz görmez
    AWAITING_ACCEPTANCE = "AWAITING_ACCEPTANCE"
    CREATE_REJECTED = "CREATE_REJECTED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    READY_FOR_PICKUP = "READY_FOR_PICKUP"
    PICKED_UP = "PICKED_UP"
    CANCEL_PENDING = "CANCEL_PENDING"  # semantic lock: iptal sürerken kabul edilemez
    CANCELLED = "CANCELLED"


class TicketAction(StrEnum):
    APPROVE = "approve"  # ApproveTicket (Create Order Saga, adım 5)
    REJECT = "reject"  # RejectTicket (Create Order Saga compensation)
    ACCEPT = "accept"  # restoran kabul etti
    START_PREPARING = "start_preparing"
    MARK_READY = "mark_ready"
    PICK_UP = "pick_up"  # DeliveryPickedUp
    BEGIN_CANCEL = "begin_cancel"  # BeginCancelTicket (Cancel Order Saga pivot)
    CONFIRM_CANCEL = "confirm_cancel"  # ConfirmCancelTicket


S, A = TicketState, TicketAction

# docs/messaging.md §6'daki Ticket durum makinesi. Tabloda olmayan her geçiş geçersizdir.
TRANSITIONS: Mapping[tuple[TicketState, TicketAction], TicketState] = {
    (S.CREATE_PENDING, A.APPROVE): S.AWAITING_ACCEPTANCE,
    (S.CREATE_PENDING, A.REJECT): S.CREATE_REJECTED,
    (S.AWAITING_ACCEPTANCE, A.ACCEPT): S.ACCEPTED,
    (S.AWAITING_ACCEPTANCE, A.BEGIN_CANCEL): S.CANCEL_PENDING,
    (S.CANCEL_PENDING, A.CONFIRM_CANCEL): S.CANCELLED,
    (S.ACCEPTED, A.START_PREPARING): S.PREPARING,
    (S.PREPARING, A.MARK_READY): S.READY_FOR_PICKUP,
    (S.READY_FOR_PICKUP, A.PICK_UP): S.PICKED_UP,
}

# Her eylemin vardığı durum tektir; ticket zaten oradaysa eylem tekrar sayılır.
TARGET: Mapping[TicketAction, TicketState] = {
    action: target for (_, action), target in TRANSITIONS.items()
}

# Restoranın kabul ettiği (artık iptal edilemeyen) durumlar.
ACCEPTED_STATES = frozenset({S.ACCEPTED, S.PREPARING, S.READY_FOR_PICKUP, S.PICKED_UP})

# Restoran ekranında varsayılan olarak listelenen durumlar.
ACTIVE_STATES = (S.AWAITING_ACCEPTANCE, S.ACCEPTED, S.PREPARING, S.READY_FOR_PICKUP)

# Saga sürerken (CREATE_PENDING) ve saga'da reddedilen ticket'lar restorana hiç gösterilmez.
HIDDEN_STATES = frozenset({S.CREATE_PENDING, S.CREATE_REJECTED})


class UnsupportedStateTransition(Exception):
    def __init__(self, state: TicketState, action: TicketAction) -> None:
        super().__init__(f"{state} durumundaki ticket'a '{action}' uygulanamaz.")
        self.state = state
        self.action = action


def apply(state: TicketState, action: TicketAction) -> tuple[TicketState, bool]:
    """Yeni durumu ve durumun değişip değişmediğini döner.

    Ticket eylemin hedef durumundaysa (aynı komut/istek tekrar geldi) değişiklik yapılmaz:
    saga'nın yeniden denemesi ve çift tıklama hata vermez, event de ikinci kez yayınlanmaz.
    """
    if TARGET[action] == state:
        return state, False
    try:
        return TRANSITIONS[(state, action)], True
    except KeyError:
        raise UnsupportedStateTransition(state, action) from None
