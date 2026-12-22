"""Kitchen servisinin HTTP uçları: restoranın ticket ekranı (findTickets, acceptOrder, ...).

Yalnızca HTTP katmanıdır: isteği doğrular (schemas), iş akışını service.py'ye bırakır ve
servis/domain hatalarını HTTP status'una çevirir.
"""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from sqlalchemy.ext.asyncio import AsyncSession

from kitchen_service import service
from kitchen_service.domain import TicketState, UnsupportedStateTransition
from kitchen_service.schemas import AcceptIn, TicketOut

router = APIRouter(tags=["kitchen"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
OwnerDep = Annotated[CurrentUser, Depends(require_roles(Role.RESTAURANT))]


def _to_http(exc: service.ServiceError | UnsupportedStateTransition) -> NoReturn:
    if isinstance(exc, UnsupportedStateTransition):
        # Örn. CANCEL_PENDING (iptal sürüyor, semantic lock) ya da sıra dışı adım.
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    raise HTTPException(status.HTTP_404_NOT_FOUND, exc.message) from exc


_ERRORS = (service.ServiceError, UnsupportedStateTransition)


@router.get("/tickets")
async def find_tickets(
    user: OwnerDep,
    session: SessionDep,
    state: Annotated[list[TicketState] | None, Query()] = None,
) -> list[TicketOut]:
    return [TicketOut.from_model(t) for t in await service.find_tickets(session, user.id, state)]


@router.post("/tickets/{ticket_id}/accept")
async def accept_ticket(
    ticket_id: str, body: AcceptIn, user: OwnerDep, session: SessionDep
) -> TicketOut:
    """acceptOrder: ticket ACCEPTED olur; bundan sonra sipariş iptal edilemez (S6)."""
    try:
        ticket = await service.accept(session, user.id, ticket_id, body.ready_by)
    except _ERRORS as exc:
        _to_http(exc)
    return TicketOut.from_model(ticket)


@router.post("/tickets/{ticket_id}/preparing")
async def start_preparing(ticket_id: str, user: OwnerDep, session: SessionDep) -> TicketOut:
    try:
        return TicketOut.from_model(await service.start_preparing(session, user.id, ticket_id))
    except _ERRORS as exc:
        _to_http(exc)


@router.post("/tickets/{ticket_id}/ready")
async def mark_ready(ticket_id: str, user: OwnerDep, session: SessionDep) -> TicketOut:
    try:
        return TicketOut.from_model(await service.mark_ready(session, user.id, ticket_id))
    except _ERRORS as exc:
        _to_http(exc)
