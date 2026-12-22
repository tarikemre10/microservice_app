"""HTTP endpoints of Kitchen: the restaurant's ticket screen."""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from sqlalchemy.ext.asyncio import AsyncSession

from kitchen_service import service
from kitchen_service.domain import TicketState, UnsupportedStateTransition
from kitchen_service.schemas import AcceptIn, DeclineIn, TicketOut

router = APIRouter(tags=["kitchen"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
OwnerDep = Annotated[CurrentUser, Depends(require_roles(Role.RESTAURANT))]


def _to_http(exc: service.ServiceError | UnsupportedStateTransition) -> NoReturn:
    if isinstance(exc, UnsupportedStateTransition):
        # E.g. CANCEL_PENDING (cancellation in progress, semantic lock) or a step out of order.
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
    """acceptOrder: the ticket becomes ACCEPTED; after this the order can no longer be cancelled."""
    try:
        ticket = await service.accept(session, user.id, ticket_id, body.ready_by)
    except _ERRORS as exc:
        _to_http(exc)
    return TicketOut.from_model(ticket)


@router.post("/tickets/{ticket_id}/decline")
async def decline_ticket(
    ticket_id: str, body: DeclineIn, user: OwnerDep, session: SessionDep
) -> TicketOut:
    """Declines a ticket awaiting acceptance; the order is cancelled and the payment reversed."""
    try:
        ticket = await service.decline(session, user.id, ticket_id, body.reason)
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
